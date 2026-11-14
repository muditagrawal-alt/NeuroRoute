import Capabilities from "./Capabilities";
import Hero from "./Hero";
import { Adopt, Band, Checking, ConsoleShowcase, Guard, Problem, Proof, Providers, Wordmark } from "./HomeSections";
import Story from "./Story";

export default function Home() {
  return (
    <>
      <Hero />
      <Providers />
      <Problem />
      <Band />
      <Story />
      <Capabilities />
      <Checking />
      <Proof />
      <Guard />
      <ConsoleShowcase />
      <Adopt />
      <Wordmark />
    </>
  );
}
